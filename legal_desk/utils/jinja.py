"""Helpers for the print formats (registered in hooks.py under ``jinja``)."""

import frappe
from frappe.utils import money_in_words as _money_in_words

from legal_desk.utils import calculations as calc


def firm():
	return frappe.get_cached_doc("LegalDesk Settings")


def money_in_words(amount) -> str:
	return _money_in_words(amount)


def short_time(value) -> str:
	return calc.short_time(value)


def timekeeper_name(name) -> str:
	return frappe.db.get_value("Legal Timekeeper", name, "full_name") or "" if name else ""


def invoice_summary(doc) -> dict:
	"""Fee lines grouped by timekeeper (hours, rate, amount) for the invoice's fee summary."""
	keepers = {}
	for row in doc.lines:
		if row.line_type != "Fee" or not row.timekeeper:
			continue
		entry = keepers.setdefault(
			row.timekeeper,
			{"name": timekeeper_name(row.timekeeper), "hours": 0.0, "amount": 0.0, "rate": row.rate},
		)
		entry["hours"] = round(entry["hours"] + (row.hours or 0), 2)
		entry["amount"] = calc.money(entry["amount"] + (row.amount or 0))
	return {
		"by_timekeeper": sorted(keepers.values(), key=lambda e: -e["amount"]),
		"fees": [r for r in doc.lines if r.line_type in ("Fee", "Fixed Fee")],
		"expenses": [r for r in doc.lines if r.line_type == "Expense"],
		"adjustments": [r for r in doc.lines if r.line_type == "Adjustment"],
	}


def matter_people(doc) -> dict:
	parties = []
	for row in doc.parties:
		parties.append(
			frappe._dict(
				name=row.party_name or frappe.db.get_value("Legal Party", row.party, "party_name"),
				role=row.role,
				adverse=row.adverse,
			)
		)
	return {
		"parties": parties,
		"team": [
			frappe._dict(name=row.full_name or timekeeper_name(row.timekeeper), role=row.team_role)
			for row in doc.team
		],
		"responsible": timekeeper_name(doc.responsible_lawyer),
	}


def matter_activity(matter: str) -> dict:
	hearings = frappe.get_all(
		"Legal Hearing",
		filters={"matter": matter},
		fields=[
			"hearing_date",
			"start_time",
			"hearing_type",
			"status",
			"court",
			"outcome_type",
			"share_outcome_with_client",
		],
		order_by="starts_at desc",
		limit=12,
	)
	updates = frappe.get_all(
		"Legal Matter Update",
		filters={"matter": matter, "visibility": ("in", ("Client", "From Client"))},
		fields=["update_date", "title", "details", "visibility"],
		order_by="update_date desc",
		limit=10,
	)
	deadlines = frappe.get_all(
		"Legal Deadline",
		filters={"matter": matter, "status": "Open"},
		fields=["title", "due_date", "deadline_type"],
		order_by="due_date asc",
		limit=10,
	)
	return {"hearings": hearings, "updates": updates, "deadlines": deadlines}


def trust_ledger(client: str) -> list:
	"""The client's trust movements, limited to the matters the person printing may see."""
	from legal_desk.utils.permissions import can_access_matter
	from legal_desk.utils.trust import client_ledger

	allowed = {}
	rows = []
	for row in client_ledger(client):
		if row.matter not in allowed:
			allowed[row.matter] = can_access_matter(row.matter, billing=True)
		if allowed[row.matter]:
			rows.append(row)
	return rows


def activity_codes() -> dict:
	"""UTBMS codes per activity ("A103 / L210"), for the pre-bill."""
	return {
		row.name: " / ".join(code for code in (row.activity_code, row.task_code) if code)
		for row in frappe.get_all("Legal Activity", fields=["name", "activity_code", "task_code"])
	}
