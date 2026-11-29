"""Number cards that need a live calculation (type "Custom"). They go through frappe.get_list, so each
person sees the figures of the matters they may see."""

import frappe
from frappe.utils import add_days, flt, get_first_day, nowdate

from legal_desk.utils.permissions import timekeeper_for_user


@frappe.whitelist()
def hearings_this_week(filters=None):
	frappe.has_permission("Legal Hearing", "read", throw=True)
	rows = frappe.get_list(
		"Legal Hearing",
		filters={"status": "Scheduled", "hearing_date": ("between", (nowdate(), add_days(nowdate(), 6)))},
		pluck="name",
		limit_page_length=0,
	)
	return {"value": len(rows), "fieldtype": "Int"}


@frappe.whitelist()
def deadlines_due(filters=None):
	frappe.has_permission("Legal Deadline", "read", throw=True)
	rows = frappe.get_list(
		"Legal Deadline",
		filters={"status": "Open", "due_date": ("<=", add_days(nowdate(), 7))},
		pluck="name",
		limit_page_length=0,
	)
	return {"value": len(rows), "fieldtype": "Int"}


@frappe.whitelist()
def unbilled_work(filters=None):
	frappe.has_permission("Legal Time Entry", "read", throw=True)
	total = 0.0
	for doctype in ("Legal Time Entry", "Legal Expense"):
		total += sum(
			flt(v)
			for v in frappe.get_list(
				doctype, filters={"status": "Unbilled", "billable": 1}, pluck="amount", limit_page_length=0
			)
		)
	return {"value": total, "fieldtype": "Currency"}


@frappe.whitelist()
def receivables(filters=None):
	frappe.has_permission("Legal Invoice", "read", throw=True)
	total = sum(
		flt(v)
		for v in frappe.get_list(
			"Legal Invoice",
			filters={"docstatus": 1, "outstanding_amount": (">", 0)},
			pluck="outstanding_amount",
			limit_page_length=0,
		)
	)
	return {"value": total, "fieldtype": "Currency"}


@frappe.whitelist()
def my_hours_this_month(filters=None):
	frappe.has_permission("Legal Time Entry", "read", throw=True)
	keeper = timekeeper_for_user()
	if not keeper:
		return {"value": 0, "fieldtype": "Float"}
	hours = sum(
		flt(v)
		for v in frappe.get_list(
			"Legal Time Entry",
			filters={"timekeeper": keeper, "entry_date": (">=", get_first_day(nowdate()))},
			pluck="hours",
			limit_page_length=0,
		)
	)
	return {"value": round(hours, 1), "fieldtype": "Float"}


@frappe.whitelist()
def trust_held(filters=None):
	frappe.has_permission("Legal Trust Entry", "read", throw=True)
	rows = frappe.get_list(
		"Legal Trust Entry", filters={"docstatus": 1}, fields=["entry_type", "amount"], limit_page_length=0
	)
	total = sum(flt(r.amount) if r.entry_type == "Deposit" else -flt(r.amount) for r in rows)
	return {"value": total, "fieldtype": "Currency"}
