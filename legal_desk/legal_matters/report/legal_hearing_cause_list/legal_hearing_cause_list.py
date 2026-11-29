# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.utils import add_days, getdate, nowdate

from legal_desk.utils import calculations as calc


def execute(filters=None):
	filters = frappe._dict(filters or {})
	start = getdate(filters.from_date or nowdate())
	end = getdate(filters.to_date or add_days(start, 6))
	query = {"hearing_date": ("between", (start, end))}
	if not filters.include_cancelled:
		query["status"] = ("!=", "Cancelled")
	for field in ("court", "appearing_lawyer"):
		if filters.get(field):
			query[field] = filters.get(field)
	rows = frappe.get_list(
		"Legal Hearing",
		filters=query,
		fields=[
			"name",
			"hearing_date",
			"start_time",
			"court",
			"courtroom",
			"case_number",
			"matter",
			"matter_title",
			"client",
			"hearing_type",
			"appearing_lawyer",
			"judge",
			"status",
			"outcome_type",
		],
		order_by="hearing_date asc, court asc, start_time asc",
		limit_page_length=0,
	)
	lawyers = dict(frappe.get_all("Legal Timekeeper", fields=["name", "full_name"], as_list=True))
	clients = dict(frappe.get_all("Legal Client", fields=["name", "client_name"], as_list=True))
	for row in rows:
		row.start_time = calc.short_time(row.start_time)
		row.lawyer = lawyers.get(row.appearing_lawyer)
		row.client_name = clients.get(row.client)
	columns = [
		{"label": _("Date"), "fieldname": "hearing_date", "fieldtype": "Date", "width": 100},
		{"label": _("Time"), "fieldname": "start_time", "fieldtype": "Data", "width": 70},
		{
			"label": _("Court"),
			"fieldname": "court",
			"fieldtype": "Link",
			"options": "Legal Court",
			"width": 190,
		},
		{"label": _("Courtroom"), "fieldname": "courtroom", "fieldtype": "Data", "width": 100},
		{"label": _("Case No."), "fieldname": "case_number", "fieldtype": "Data", "width": 140},
		{
			"label": _("Matter"),
			"fieldname": "matter",
			"fieldtype": "Link",
			"options": "Legal Matter",
			"width": 140,
		},
		{"label": _("Title"), "fieldname": "matter_title", "fieldtype": "Data", "width": 240},
		{"label": _("Client"), "fieldname": "client_name", "fieldtype": "Data", "width": 160},
		{"label": _("Type"), "fieldname": "hearing_type", "fieldtype": "Data", "width": 110},
		{"label": _("Lawyer"), "fieldname": "lawyer", "fieldtype": "Data", "width": 140},
		{"label": _("Judge"), "fieldname": "judge", "fieldtype": "Data", "width": 120},
		{"label": _("Status"), "fieldname": "status", "fieldtype": "Data", "width": 90},
		{
			"label": _("Hearing"),
			"fieldname": "name",
			"fieldtype": "Link",
			"options": "Legal Hearing",
			"width": 130,
		},
	]
	summary = [
		{"label": _("Hearings"), "value": len(rows), "indicator": "blue"},
		{"label": _("Courts"), "value": len({r.court for r in rows}), "indicator": "green"},
	]
	return columns, rows, None, None, summary
