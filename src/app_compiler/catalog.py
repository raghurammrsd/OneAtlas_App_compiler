from __future__ import annotations

from .utils import clone, column

FEATURE_PATTERNS: dict[str, list[str]] = {
    "auth": ["login", "sign in", "signup", "authentication", "auth", "user account", "accounts"],
    "rbac": ["role based", "role-based", "roles", "permissions", "admin", "manager", "staff"],
    "dashboard": ["dashboard", "home screen", "overview", "summary"],
    "analytics": ["analytics", "metrics", "reports", "reporting", "insights", "kpi"],
    "payments": ["payment", "payments", "checkout", "stripe", "billing", "subscription"],
    "premium": ["premium", "paid plan", "pricing plan", "subscription plan", "pro plan"],
    "search": ["search", "filter", "filters", "sort"],
    "notifications": ["notification", "notifications", "email alerts", "alerts", "reminders"],
    "approval": ["approval", "approve", "review queue", "moderation", "workflow"],
    "calendar": ["calendar", "schedule", "booking", "appointments"],
    "files": ["upload", "file", "attachment", "document", "resume"],
    "import_export": ["import", "export", "csv"],
    "public_access": ["public", "guest", "anonymous"],
    "no_login": ["no login", "without login", "no authentication", "public only"],
    "api_access": ["api", "webhook", "integration", "integrations"],
}


def entity(identifier: str, fields: list[str | dict], description: str) -> dict:
    return {
        "id": identifier,
        "name": identifier,
        "description": description,
        "fields": [
            column(field) if isinstance(field, str) else column(field["name"], **{k: v for k, v in field.items() if k != "name"})
            for field in fields
        ],
    }


COMMON_ENTITIES: dict[str, dict] = {
    "user": entity("User", [
        {"name": "email", "type": "email", "required": True, "unique": True},
        {"name": "name", "required": True},
        {"name": "role", "type": "enum", "required": True},
        {"name": "plan", "type": "enum", "default": "free"},
        {"name": "status", "type": "enum", "default": "active"},
    ], "Authenticated account record."),
    "contact": entity("Contact", [
        {"name": "first_name", "required": True},
        {"name": "last_name", "required": True},
        {"name": "email", "type": "email"},
        "phone",
        "company",
        {"name": "status", "type": "enum", "default": "lead"},
        "notes",
    ], "Person or lead tracked by the product."),
    "company": entity("Company", [
        {"name": "name", "required": True},
        "website",
        "industry",
        {"name": "status", "type": "enum", "default": "active"},
    ], "Organization related to customers or deals."),
    "deal": entity("Deal", [
        {"name": "name", "required": True},
        {"name": "company_id", "type": "uuid", "references": "companies.id"},
        {"name": "amount", "type": "decimal"},
        {"name": "stage", "type": "enum", "default": "new"},
        {"name": "close_date", "type": "datetime"},
    ], "Revenue opportunity or pipeline item."),
    "activity": entity("Activity", [
        {"name": "contact_id", "type": "uuid", "references": "contacts.id"},
        {"name": "type", "type": "enum", "required": True},
        "summary",
        {"name": "due_at", "type": "datetime"},
        {"name": "completed", "type": "boolean", "default": False},
    ], "Task, note, or follow-up activity."),
    "customer": entity("Customer", [
        {"name": "name", "required": True},
        {"name": "email", "type": "email"},
        "phone",
        {"name": "status", "type": "enum", "default": "active"},
    ], "Customer profile."),
    "product": entity("Product", [
        {"name": "name", "required": True},
        "sku",
        {"name": "price", "type": "decimal", "required": True},
        {"name": "status", "type": "enum", "default": "active"},
        "description",
    ], "Sellable or trackable product."),
    "order": entity("Order", [
        {"name": "customer_id", "type": "uuid", "references": "customers.id"},
        {"name": "status", "type": "enum", "default": "draft"},
        {"name": "total_amount", "type": "decimal", "default": 0},
        {"name": "placed_at", "type": "datetime"},
    ], "Purchase or fulfillment transaction."),
    "invoice": entity("Invoice", [
        {"name": "customer_id", "type": "uuid", "references": "customers.id"},
        {"name": "invoice_number", "required": True, "unique": True},
        {"name": "status", "type": "enum", "default": "draft"},
        {"name": "amount_due", "type": "decimal", "required": True},
        {"name": "due_date", "type": "datetime"},
    ], "Billing document."),
    "project": entity("Project", [
        {"name": "name", "required": True},
        "description",
        {"name": "status", "type": "enum", "default": "active"},
        {"name": "due_date", "type": "datetime"},
    ], "Work container."),
    "task": entity("Task", [
        {"name": "title", "required": True},
        "description",
        {"name": "status", "type": "enum", "default": "todo"},
        {"name": "priority", "type": "enum", "default": "normal"},
        {"name": "project_id", "type": "uuid", "references": "projects.id"},
        {"name": "assignee_user_id", "type": "uuid", "references": "users.id"},
    ], "Action item."),
    "comment": entity("Comment", [
        {"name": "body", "type": "text", "required": True},
        {"name": "author_user_id", "type": "uuid", "references": "users.id"},
    ], "Threaded note."),
    "ticket": entity("Ticket", [
        {"name": "subject", "required": True},
        {"name": "description", "type": "text"},
        {"name": "status", "type": "enum", "default": "open"},
        {"name": "priority", "type": "enum", "default": "normal"},
        {"name": "customer_id", "type": "uuid", "references": "customers.id"},
    ], "Support request."),
    "resource": entity("Resource", [
        {"name": "name", "required": True},
        {"name": "type", "type": "enum"},
        {"name": "capacity", "type": "integer"},
        {"name": "status", "type": "enum", "default": "available"},
    ], "Bookable resource."),
    "booking": entity("Booking", [
        {"name": "resource_id", "type": "uuid", "references": "resources.id"},
        {"name": "customer_id", "type": "uuid", "references": "customers.id"},
        {"name": "starts_at", "type": "datetime", "required": True},
        {"name": "ends_at", "type": "datetime", "required": True},
        {"name": "status", "type": "enum", "default": "pending"},
    ], "Reservation or appointment."),
    "course": entity("Course", [
        {"name": "title", "required": True},
        "description",
        {"name": "status", "type": "enum", "default": "draft"},
        {"name": "price", "type": "decimal", "default": 0},
    ], "Learning content container."),
    "lesson": entity("Lesson", [
        {"name": "course_id", "type": "uuid", "references": "courses.id"},
        {"name": "title", "required": True},
        {"name": "content", "type": "text"},
        {"name": "position", "type": "integer"},
    ], "Course unit."),
    "enrollment": entity("Enrollment", [
        {"name": "course_id", "type": "uuid", "references": "courses.id"},
        {"name": "student_user_id", "type": "uuid", "references": "users.id"},
        {"name": "status", "type": "enum", "default": "active"},
        {"name": "progress_percent", "type": "integer", "default": 0},
    ], "Learner enrollment."),
    "candidate": entity("Candidate", [
        {"name": "name", "required": True},
        {"name": "email", "type": "email"},
        "phone",
        {"name": "stage", "type": "enum", "default": "applied"},
        "resume_url",
    ], "Hiring candidate."),
    "job": entity("Job", [
        {"name": "title", "required": True},
        "department",
        "location",
        {"name": "status", "type": "enum", "default": "open"},
    ], "Open role."),
    "patient": entity("Patient", [
        {"name": "name", "required": True},
        {"name": "date_of_birth", "type": "datetime"},
        "phone",
        {"name": "status", "type": "enum", "default": "active"},
    ], "Patient profile."),
    "appointment": entity("Appointment", [
        {"name": "patient_id", "type": "uuid", "references": "patients.id"},
        {"name": "starts_at", "type": "datetime", "required": True},
        {"name": "status", "type": "enum", "default": "scheduled"},
        "notes",
    ], "Scheduled care event."),
    "account": entity("Account", [
        {"name": "name", "required": True},
        {"name": "type", "type": "enum"},
        {"name": "balance", "type": "decimal", "default": 0},
    ], "Financial account."),
    "transaction": entity("Transaction", [
        {"name": "account_id", "type": "uuid", "references": "accounts.id"},
        {"name": "amount", "type": "decimal", "required": True},
        {"name": "category", "type": "enum"},
        {"name": "occurred_at", "type": "datetime"},
    ], "Financial movement."),
    "post": entity("Post", [
        {"name": "title", "required": True},
        {"name": "body", "type": "text"},
        {"name": "status", "type": "enum", "default": "draft"},
        {"name": "published_at", "type": "datetime"},
    ], "Published content."),
    "listing": entity("Listing", [
        {"name": "title", "required": True},
        "description",
        {"name": "price", "type": "decimal"},
        {"name": "status", "type": "enum", "default": "draft"},
    ], "Marketplace listing."),
    "vendor": entity("Vendor", [
        {"name": "name", "required": True},
        {"name": "email", "type": "email"},
        {"name": "status", "type": "enum", "default": "active"},
    ], "Seller profile."),
    "inventory_item": entity("InventoryItem", [
        {"name": "product_id", "type": "uuid", "references": "products.id"},
        {"name": "quantity", "type": "integer", "default": 0},
        "location",
        {"name": "reorder_level", "type": "integer", "default": 10},
    ], "Stock count."),
    "supplier": entity("Supplier", [
        {"name": "name", "required": True},
        {"name": "email", "type": "email"},
        "phone",
    ], "Supply partner."),
    "plan": entity("Plan", [
        {"name": "name", "required": True, "unique": True},
        {"name": "price", "type": "decimal", "default": 0},
        {"name": "billing_interval", "type": "enum", "default": "monthly"},
        {"name": "features", "type": "json", "default": []},
    ], "Pricing plan."),
    "subscription": entity("Subscription", [
        {"name": "user_id", "type": "uuid", "references": "users.id"},
        {"name": "plan_id", "type": "uuid", "references": "plans.id"},
        {"name": "status", "type": "enum", "default": "active"},
        {"name": "current_period_end", "type": "datetime"},
    ], "User billing state."),
    "payment": entity("Payment", [
        {"name": "user_id", "type": "uuid", "references": "users.id"},
        {"name": "subscription_id", "type": "uuid", "references": "subscriptions.id"},
        {"name": "amount", "type": "decimal", "required": True},
        {"name": "status", "type": "enum", "default": "pending"},
        {"name": "provider_reference"},
    ], "Payment transaction."),
    "analytics_event": entity("AnalyticsEvent", [
        {"name": "user_id", "type": "uuid", "references": "users.id"},
        {"name": "event_name", "required": True},
        "entity",
        {"name": "occurred_at", "type": "datetime"},
    ], "Product analytics event."),
    "audit_log": entity("AuditLog", [
        {"name": "user_id", "type": "uuid", "references": "users.id"},
        {"name": "action", "required": True},
        "entity",
        {"name": "entity_id", "type": "uuid"},
    ], "Security and change history."),
}

DOMAIN_PROFILES: dict[str, dict] = {
    "crm": {"label": "CRM", "keywords": ["crm", "sales", "leads", "pipeline", "contacts", "deals"], "entities": ["contact", "company", "deal", "activity"], "roles": ["sales_rep", "manager"], "features": ["auth", "rbac", "dashboard", "search"]},
    "ecommerce": {"label": "Commerce", "keywords": ["shop", "store", "ecommerce", "e-commerce", "cart", "orders", "products"], "entities": ["customer", "product", "order", "payment"], "roles": ["customer", "staff"], "features": ["auth", "dashboard", "payments", "search"]},
    "learning": {"label": "Learning", "keywords": ["course", "learning", "lesson", "student", "teacher", "lms", "training"], "entities": ["course", "lesson", "enrollment"], "roles": ["instructor", "student"], "features": ["auth", "dashboard", "premium"]},
    "project_management": {"label": "Project Management", "keywords": ["project", "tasks", "kanban", "roadmap", "sprint"], "entities": ["project", "task", "comment"], "roles": ["owner", "member"], "features": ["auth", "dashboard", "notifications"]},
    "support": {"label": "Support Desk", "keywords": ["support", "tickets", "helpdesk", "customer service"], "entities": ["customer", "ticket", "comment"], "roles": ["agent", "customer"], "features": ["auth", "dashboard", "notifications"]},
    "booking": {"label": "Booking", "keywords": ["booking", "appointment", "reservation", "schedule", "calendar"], "entities": ["customer", "resource", "booking"], "roles": ["staff", "customer"], "features": ["auth", "dashboard", "calendar", "notifications"]},
    "hr": {"label": "Hiring", "keywords": ["hr", "recruit", "candidate", "hiring", "jobs", "interview"], "entities": ["candidate", "job", "comment"], "roles": ["recruiter", "hiring_manager"], "features": ["auth", "dashboard", "approval"]},
    "healthcare": {"label": "Healthcare", "keywords": ["patient", "clinic", "doctor", "health", "care"], "entities": ["patient", "appointment", "comment"], "roles": ["clinician", "staff"], "features": ["auth", "rbac", "dashboard", "calendar"]},
    "finance": {"label": "Finance", "keywords": ["finance", "budget", "expense", "transactions", "accounting"], "entities": ["account", "transaction", "invoice"], "roles": ["accountant", "manager"], "features": ["auth", "dashboard", "analytics"]},
    "content": {"label": "Content", "keywords": ["blog", "cms", "content", "post", "publishing"], "entities": ["post", "comment"], "roles": ["editor", "author"], "features": ["dashboard", "approval", "public_access"]},
    "marketplace": {"label": "Marketplace", "keywords": ["marketplace", "vendors", "seller", "listing", "buyers"], "entities": ["vendor", "listing", "order", "payment"], "roles": ["vendor", "customer"], "features": ["auth", "payments", "dashboard"]},
    "inventory": {"label": "Inventory", "keywords": ["inventory", "warehouse", "stock", "suppliers", "purchase orders"], "entities": ["product", "inventory_item", "supplier"], "roles": ["operator", "manager"], "features": ["auth", "dashboard", "notifications"]},
    "generic": {"label": "Internal Tool", "keywords": ["app", "tool", "portal", "system"], "entities": ["project", "task"], "roles": ["member"], "features": ["auth", "dashboard"]},
}

ENTITY_KEYWORDS: dict[str, list[str]] = {
    "contact": ["contact", "contacts", "lead", "leads"],
    "company": ["company", "companies", "organization", "organizations"],
    "deal": ["deal", "deals", "opportunity", "opportunities", "pipeline"],
    "activity": ["activity", "activities", "follow up", "follow-up"],
    "customer": ["customer", "customers", "client", "clients"],
    "product": ["product", "products", "catalog", "items"],
    "order": ["order", "orders", "purchase"],
    "invoice": ["invoice", "invoices"],
    "project": ["project", "projects"],
    "task": ["task", "tasks", "todo", "todos"],
    "comment": ["comment", "comments", "notes"],
    "ticket": ["ticket", "tickets", "support request"],
    "booking": ["booking", "bookings", "reservation", "appointments"],
    "resource": ["resource", "resources", "room", "rooms"],
    "course": ["course", "courses"],
    "lesson": ["lesson", "lessons"],
    "enrollment": ["enrollment", "enrollments"],
    "candidate": ["candidate", "candidates", "applicant", "applicants"],
    "job": ["job", "jobs", "opening", "openings"],
    "patient": ["patient", "patients"],
    "appointment": ["appointment", "appointments"],
    "account": ["account", "accounts"],
    "transaction": ["transaction", "transactions", "expense", "expenses"],
    "post": ["post", "posts", "article", "articles"],
    "listing": ["listing", "listings"],
    "vendor": ["vendor", "vendors", "seller", "sellers"],
    "inventory_item": ["stock", "inventory item", "inventory items"],
    "supplier": ["supplier", "suppliers"],
    "plan": ["plan", "plans", "pricing"],
    "subscription": ["subscription", "subscriptions"],
    "payment": ["payment", "payments"],
}

ROLE_KEYWORDS: dict[str, list[str]] = {
    "admin": ["admin", "admins", "administrator"],
    "member": ["member", "members", "user", "users"],
    "manager": ["manager", "managers"],
    "sales_rep": ["sales rep", "salesperson", "sales team"],
    "customer": ["customer", "customers", "client", "clients"],
    "staff": ["staff", "operator", "operations"],
    "vendor": ["vendor", "vendors", "seller", "sellers"],
    "instructor": ["teacher", "instructor", "coach"],
    "student": ["student", "students", "learner", "learners"],
    "owner": ["owner", "owners"],
    "agent": ["agent", "agents"],
    "recruiter": ["recruiter", "recruiters"],
    "hiring_manager": ["hiring manager", "hiring managers"],
    "clinician": ["clinician", "doctor", "nurse"],
    "accountant": ["accountant", "finance team"],
    "editor": ["editor", "editors"],
    "author": ["author", "authors"],
    "visitor": ["visitor", "guest", "anonymous", "public"],
}


def common_entity(identifier: str) -> dict:
    return clone(COMMON_ENTITIES[identifier])
