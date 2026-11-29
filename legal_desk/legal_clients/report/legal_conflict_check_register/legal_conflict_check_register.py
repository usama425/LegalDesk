# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.utils import add_months, getdate, nowdate


def execute(filters=None):
	filters = frappe._dict(filters or {})
	start = getdate(filters.from_date or add_months(nowdate(), -6))
	end = getdate(filters.to_date or nowdate())
	query = {"creation": ("between", (f"{start} 00:00:00", f"{end} 23:59:59"))}
	if filters.status:
		query["status"] = filters.status
	rows = frappe.get_list(
		"Legal Conflict Check",
		filters=query,
		fields=[
			"name",
			"creation",
			"prospective_client",
			"practice_area",
			"requested_by",
			"status",
			"hit_count",
			"checked_on",
			"decided_by",
			"decided_on",
			"decision_notes",
			"matter",
		],
		order_by="creation desc",
		limit_page_length=0,
	)
	columns = [
		{
			"label": _("Check"),
			"fieldname": "name",
			"fieldtype": "Link",
			"options": "Legal Conflict Check",
			"width": 140,
		},
		{"label": _("Created"), "fieldname": "creation", "fieldtype": "Datetime", "width": 150},
		{"label": _("Client"), "fieldname": "prospective_client", "fieldtype": "Data", "width": 180},
		{"label": _("Practice Area"), "fieldname": "practice_area", "fieldtype": "Data", "width": 140},
		{
			"label": _("Requested By"),
			"fieldname": "requested_by",
			"fieldtype": "Link",
			"options": "User",
			"width": 170,
		},
		{"label": _("Status"), "fieldname": "status", "fieldtype": "Data", "width": 130},
		{"label": _("Possible Matches"), "fieldname": "hit_count", "fieldtype": "Int", "width": 120},
		{
			"label": _("Decided By"),
			"fieldname": "decided_by",
			"fieldtype": "Link",
			"options": "User",
			"width": 170,
		},
		{"label": _("Decided On"), "fieldname": "decided_on", "fieldtype": "Datetime", "width": 150},
		{"label": _("Reasons"), "fieldname": "decision_notes", "fieldtype": "Data", "width": 260},
		{
			"label": _("Matter"),
			"fieldname": "matter",
			"fieldtype": "Link",
			"options": "Legal Matter",
			"width": 140,
		},
	]
	counts = {}
	for row in rows:
		counts[row.status] = counts.get(row.status, 0) + 1
	summary = [
		{
			"label": _(status),
			"value": count,
			"indicator": {"Declined": "red", "Waived": "purple", "Cleared": "green"}.get(status, "blue"),
		}
		for status, count in sorted(counts.items())
	]
	return columns, rows, None, None, summary
