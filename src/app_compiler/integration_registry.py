from __future__ import annotations

from typing import Any

from .appspec_models import IntegrationActionDescriptor, IntegrationDescriptor, IntegrationTriggerDescriptor


def trigger(event: str, description: str, entity_hints: list[str] | None = None) -> dict[str, Any]:
    return IntegrationTriggerDescriptor(event=event, description=description, entityHints=entity_hints or []).model_dump()


def action(identifier: str, description: str, inputs: dict[str, str], outputs: dict[str, str] | None = None) -> dict[str, Any]:
    return IntegrationActionDescriptor(
        id=identifier,
        description=description,
        inputSchema=inputs,
        outputSchema=outputs or {"ok": "boolean", "providerReference": "string"},
    ).model_dump()


def integration(
    identifier: str,
    display_name: str,
    auth_type: str,
    implemented: bool,
    triggers: list[dict[str, Any]],
    actions: list[dict[str, Any]],
    notes: str | None = None,
) -> dict[str, Any]:
    return IntegrationDescriptor(
        id=identifier,
        displayName=display_name,
        authType=auth_type,  # type: ignore[arg-type]
        implemented=implemented,
        triggers=[IntegrationTriggerDescriptor.model_validate(item) for item in triggers],
        actions=[IntegrationActionDescriptor.model_validate(item) for item in actions],
        notes=notes,
    ).model_dump()


INTEGRATION_REGISTRY: dict[str, dict[str, Any]] = {
    "slack": integration(
        "slack",
        "Slack",
        "oauth2",
        True,
        [
            trigger("record_created", "A generated entity record is created."),
            trigger("record_updated", "A generated entity record is updated."),
            trigger("status_changed", "A status-like field changes value.", ["Task", "Deal", "LeaveRequest"]),
        ],
        [
            action("send_message", "Send a message to a Slack channel.", {"channel": "string", "text": "string", "blocks": "json"}),
            action("send_dm", "Send a direct message to a Slack user.", {"userId": "string", "text": "string"}),
            action("post_formatted_block", "Post a structured Block Kit payload.", {"channel": "string", "blocks": "json"}),
        ],
    ),
    "whatsapp": integration(
        "whatsapp",
        "WhatsApp via Twilio",
        "api_key",
        True,
        [
            trigger("user_action", "A user completes an app action."),
            trigger("status_changed", "A tracked record changes status.", ["Deal", "Event", "Booking"]),
        ],
        [
            action("send_template_message", "Send an approved WhatsApp template message.", {"to": "string", "templateName": "string", "variables": "json"}),
            action("send_notification", "Send a notification message.", {"to": "string", "body": "string"}),
            action("trigger_conversation", "Start a guided WhatsApp conversation.", {"to": "string", "conversationKey": "string"}),
        ],
    ),
    "gmail": integration(
        "gmail",
        "Gmail / Google Workspace",
        "oauth2",
        True,
        [
            trigger("record_event", "A generated record event should send an email."),
            trigger("calendar_event", "A generated event should create a calendar entry.", ["Event", "Booking", "Appointment"]),
        ],
        [
            action("send_email", "Send an email message.", {"to": "string", "subject": "string", "body": "string"}),
            action("create_calendar_event", "Create a Google Calendar event.", {"title": "string", "startsAt": "datetime", "attendees": "json"}),
            action("update_google_sheet", "Update a Google Sheet row.", {"spreadsheetId": "string", "range": "string", "values": "json"}),
        ],
    ),
    "stripe": integration(
        "stripe",
        "Stripe",
        "api_key",
        True,
        [
            trigger("subscription_event", "A subscription is created or updated.", ["Subscription"]),
            trigger("payment_event", "A payment succeeds, fails, or is refunded.", ["Payment", "Order"]),
        ],
        [
            action("create_customer", "Create or update a Stripe customer.", {"email": "email", "name": "string", "metadata": "json"}),
            action("charge", "Create a payment intent or charge.", {"customerId": "string", "amount": "decimal", "currency": "string"}),
            action("manage_subscription", "Create, update, or cancel a subscription.", {"customerId": "string", "priceId": "string", "mode": "string"}),
            action("issue_refund", "Issue a refund for a payment.", {"paymentId": "string", "amount": "decimal"}),
        ],
    ),
    "webhook": integration(
        "webhook",
        "Webhook",
        "webhook_secret",
        True,
        [
            trigger("any", "Any generated entity event."),
        ],
        [
            action("post_payload", "POST a signed JSON payload to a configured URL.", {"url": "url", "payload": "json", "hmacSignature": "string"}),
        ],
    ),
    "salesforce": integration(
        "salesforce",
        "Salesforce",
        "oauth2",
        False,
        [trigger("crm_entity_synced", "A CRM entity should be synchronized.", ["Lead", "Contact", "Opportunity", "Account"])],
        [
            action("create_or_update_lead", "Create or update a Salesforce Lead.", {"email": "email", "name": "string", "company": "string"}),
            action("create_or_update_contact", "Create or update a Salesforce Contact.", {"email": "email", "name": "string"}),
            action("create_or_update_opportunity", "Create or update a Salesforce Opportunity.", {"name": "string", "amount": "decimal", "stage": "string"}),
            action("create_or_update_account", "Create or update a Salesforce Account.", {"name": "string", "website": "url"}),
        ],
        "Stubbed metadata only; live OAuth and REST execution are intentionally outside this compiler slice.",
    ),
    "hubspot": integration(
        "hubspot",
        "HubSpot",
        "oauth2",
        False,
        [trigger("contact_or_deal_event", "A contact or deal is created or updated.", ["Contact", "Deal"])],
        [
            action("create_or_update_contact", "Create or update a HubSpot contact.", {"email": "email", "name": "string"}),
            action("add_to_sequence", "Add a contact to a HubSpot sequence.", {"contactId": "string", "sequenceId": "string"}),
            action("update_deal_stage", "Update a deal stage.", {"dealId": "string", "stage": "string"}),
        ],
    ),
    "notion": integration(
        "notion",
        "Notion",
        "oauth2",
        False,
        [trigger("data_change", "A generated record changes.", ["Post", "Task", "Project"])],
        [
            action("create_page", "Create a Notion page.", {"databaseId": "string", "title": "string", "properties": "json"}),
            action("append_block", "Append a block to a Notion page.", {"pageId": "string", "block": "json"}),
            action("update_database_row", "Update Notion database properties.", {"pageId": "string", "properties": "json"}),
        ],
    ),
    "airtable": integration(
        "airtable",
        "Airtable",
        "api_key",
        False,
        [trigger("record_event", "A generated record event should sync to Airtable.")],
        [
            action("create_record", "Create an Airtable record.", {"baseId": "string", "table": "string", "fields": "json"}),
            action("update_field", "Update an Airtable field.", {"recordId": "string", "fields": "json"}),
            action("trigger_automation", "Trigger an Airtable automation.", {"automationId": "string", "payload": "json"}),
        ],
    ),
    "twilio_sms": integration(
        "twilio_sms",
        "Twilio SMS",
        "api_key",
        False,
        [trigger("user_action", "A user action or status change should send SMS.")],
        [
            action("send_sms", "Send an SMS notification.", {"to": "string", "body": "string"}),
            action("trigger_otp", "Trigger an OTP flow.", {"to": "string", "purpose": "string"}),
        ],
    ),
    "google_sheets": integration(
        "google_sheets",
        "Google Sheets",
        "oauth2",
        False,
        [trigger("data_export", "A generated report or record should be exported.")],
        [
            action("append_row", "Append a row to a sheet.", {"spreadsheetId": "string", "sheetName": "string", "row": "json"}),
            action("update_cell", "Update a cell.", {"spreadsheetId": "string", "range": "string", "value": "string"}),
            action("create_sheet_tab", "Create a new sheet tab.", {"spreadsheetId": "string", "title": "string"}),
        ],
    ),
    "jira": integration(
        "jira",
        "Jira",
        "oauth2",
        False,
        [trigger("task_or_issue_event", "A generated task should sync to an issue tracker.", ["Task", "Project"])],
        [
            action("create_issue", "Create a Jira issue.", {"projectKey": "string", "summary": "string", "description": "text"}),
            action("update_status", "Update a Jira issue status.", {"issueKey": "string", "status": "string"}),
            action("add_comment", "Add a Jira issue comment.", {"issueKey": "string", "body": "text"}),
            action("assign_user", "Assign a Jira issue.", {"issueKey": "string", "accountId": "string"}),
        ],
    ),
    "github": integration(
        "github",
        "GitHub",
        "oauth2",
        False,
        [trigger("dev_workflow_trigger", "A generated workflow should trigger developer automation.")],
        [
            action("create_issue", "Create a GitHub issue.", {"repo": "string", "title": "string", "body": "text"}),
            action("comment_on_pr", "Comment on a pull request.", {"repo": "string", "pullNumber": "integer", "body": "text"}),
            action("workflow_dispatch", "Trigger a GitHub workflow dispatch.", {"repo": "string", "workflow": "string", "inputs": "json"}),
        ],
    ),
    "zapier": integration(
        "zapier",
        "Zapier via Webhook",
        "webhook_secret",
        False,
        [trigger("any", "Any generated event can be sent to Zapier.")],
        [
            action("send_webhook_payload", "Send a structured payload to a Zapier webhook URL.", {"url": "url", "payload": "json"}),
        ],
    ),
}


INTEGRATION_ALIASES: dict[str, list[str]] = {
    "slack": ["slack"],
    "whatsapp": ["whatsapp", "whats app"],
    "gmail": ["gmail", "email", "google workspace", "calendar"],
    "stripe": ["stripe", "subscription", "subscriptions", "payment", "payments", "checkout"],
    "webhook": ["webhook", "webhooks"],
    "salesforce": ["salesforce"],
    "hubspot": ["hubspot"],
    "notion": ["notion"],
    "airtable": ["airtable"],
    "twilio_sms": ["twilio sms", "sms", "otp"],
    "google_sheets": ["google sheet", "google sheets", "sheet", "spreadsheet"],
    "jira": ["jira"],
    "github": ["github", "pull request", "workflow dispatch"],
    "zapier": ["zapier"],
}


def get_integration_registry() -> dict[str, Any]:
    return {
        "integrations": [INTEGRATION_REGISTRY[key] for key in sorted(INTEGRATION_REGISTRY)],
        "implemented": sorted(key for key, item in INTEGRATION_REGISTRY.items() if item["implemented"]),
        "stubbed": sorted(key for key, item in INTEGRATION_REGISTRY.items() if not item["implemented"]),
    }


def integration_exists(identifier: str) -> bool:
    return identifier in INTEGRATION_REGISTRY


def action_exists(integration_id: str, action_id: str) -> bool:
    item = INTEGRATION_REGISTRY.get(integration_id)
    return bool(item and any(action_item["id"] == action_id for action_item in item["actions"]))


def first_action(integration_id: str) -> str:
    item = INTEGRATION_REGISTRY.get(integration_id)
    if not item or not item["actions"]:
        return "post_payload"
    return item["actions"][0]["id"]


def valid_integrations(integration_ids: list[str]) -> list[str]:
    seen: set[str] = set()
    valid: list[str] = []
    for identifier in integration_ids:
        if identifier in INTEGRATION_REGISTRY and identifier not in seen:
            valid.append(identifier)
            seen.add(identifier)
    return valid

