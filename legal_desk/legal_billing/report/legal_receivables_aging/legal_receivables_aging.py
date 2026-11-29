# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.utils import date_diff, flt, getdate, nowdate

from legal_desk.utils import calculations as calc

BUCKETS = ("Not Due", "1-30 Days", "31-60 Days", "61-90 Days", "Over 90 Days")


def execute(filters=None):
	filters = frappe._dict(filters or {})
	today = getdate(filters.as_on or nowdate())
	query = {"docstatus": 1, "outstanding_amount": (">", 0)}
	if filters.client:
		query["client"] = filters.client
	invoices = frappe.get_list(
		"Legal Invoice",
		filters=query,
		fields=[
			"name",
			"client",
			"client_name",
			"matter",
			"matter_title",
			"invoice_date",
			"due_date",
			"grand_total",
			"outstanding_amount",
		],
		order_by="due_date asc",
		limit_page_length=0,
	)
	data = []
	for row in invoices:
		overdue = date_diff(today, row.due_date)
		bucket = calc.aging_bucket(overdue)
		data.append(
			{
				**row,
				"days_overdue": max(overdue, 0),
				**{b: (flt(row.outstanding_amount) if b == bucket else 0) for b in BUCKETS},
			}
		)
	columns = [
		{
			"label": _("Invoice"),
			"fieldname": "name",
			"fieldtype": "Link",
			"options": "Legal Invoice",
			"width": 140,
		},
		{"label": _("Client"), "fieldname": "client_name", "fieldtype": "Data", "width": 160},
		{
			"label": _("Matter"),
			"fieldname": "matter",
			"fieldtype": "Link",
			"options": "Legal Matter",
			"width": 140,
		},
		{"label": _("Invoice Date"), "fieldname": "invoice_date", "fieldtype": "Date", "width": 100},
		{"label": _("Due"), "fieldname": "due_date", "fieldtype": "Date", "width": 100},
		{"label": _("Days Overdue"), "fieldname": "days_overdue", "fieldtype": "Int", "width": 100},
		{"label": _("Total"), "fieldname": "grand_total", "fieldtype": "Currency", "width": 110},
		{"label": _("Outstanding"), "fieldname": "outstanding_amount", "fieldtype": "Currency", "width": 120},
	] + [{"label": _(b), "fieldname": b, "fieldtype": "Currency", "width": 110} for b in BUCKETS]
	chart = {
		"data": {
			"labels": [_(b) for b in BUCKETS],
			"datasets": [
				{"name": _("Outstanding"), "values": [round(sum(r[b] for r in data), 2) for b in BUCKETS]}
			],
		},
		"type": "bar",
		"colors": ["#ea580c"],
		"fieldtype": "Currency",
	}
	summary = [
		{
			"label": _("Outstanding"),
			"value": round(sum(flt(r["outstanding_amount"]) for r in data), 2),
			"datatype": "Currency",
			"indicator": "orange",
		},
		{
			"label": _("Overdue"),
			"value": round(sum(flt(r["outstanding_amount"]) for r in data if r["days_overdue"] > 0), 2),
			"datatype": "Currency",
			"indicator": "red",
		},
		{"label": _("Clients Owing"), "value": len({r["client"] for r in data}), "indicator": "blue"},
	]
	return columns, data, None, chart, summary
