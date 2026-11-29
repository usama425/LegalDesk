# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.utils import add_days, cint, date_diff, getdate, nowdate


def execute(filters=None):
	filters = frappe._dict(filters or {})
	today = getdate(nowdate())
	query = {
		"status": ("in", ("Open", "Missed")),
		"due_date": ("<=", add_days(today, cint(filters.days) or 30)),
	}
	for field in ("assigned_to", "deadline_type", "matter"):
		if filters.get(field):
			query[field] = filters.get(field)
	rows = frappe.get_list(
		"Legal Deadline",
		filters=query,
		fields=[
			"name",
			"title",
			"matter",
			"matter_title",
			"due_date",
			"due_time",
			"deadline_type",
			"priority",
			"status",
			"assigned_to",
			"source",
		],
		order_by="due_date asc",
		limit_page_length=0,
	)
	for row in rows:
		row.days_left = date_diff(row.due_date, today)
	columns = [
		{"label": _("Due"), "fieldname": "due_date", "fieldtype": "Date", "width": 100},
		{"label": _("Days Left"), "fieldname": "days_left", "fieldtype": "Int", "width": 80},
		{
			"label": _("Deadline"),
			"fieldname": "name",
			"fieldtype": "Link",
			"options": "Legal Deadline",
			"width": 130,
		},
		{"label": _("What"), "fieldname": "title", "fieldtype": "Data", "width": 260},
		{
			"label": _("Matter"),
			"fieldname": "matter",
			"fieldtype": "Link",
			"options": "Legal Matter",
			"width": 140,
		},
		{"label": _("Title"), "fieldname": "matter_title", "fieldtype": "Data", "width": 220},
		{"label": _("Type"), "fieldname": "deadline_type", "fieldtype": "Data", "width": 130},
		{"label": _("Priority"), "fieldname": "priority", "fieldtype": "Data", "width": 90},
		{"label": _("Status"), "fieldname": "status", "fieldtype": "Data", "width": 80},
		{
			"label": _("Assigned To"),
			"fieldname": "assigned_to",
			"fieldtype": "Link",
			"options": "User",
			"width": 180,
		},
		{"label": _("Source"), "fieldname": "source", "fieldtype": "Data", "width": 80},
	]
	summary = [
		{"label": _("Missed"), "value": len([r for r in rows if r.status == "Missed"]), "indicator": "red"},
		{
			"label": _("Due This Week"),
			"value": len([r for r in rows if r.status == "Open" and r.days_left <= 7]),
			"indicator": "orange",
		},
		{
			"label": _("Later"),
			"value": len([r for r in rows if r.status == "Open" and r.days_left > 7]),
			"indicator": "blue",
		},
	]
	return columns, rows, None, None, summary
