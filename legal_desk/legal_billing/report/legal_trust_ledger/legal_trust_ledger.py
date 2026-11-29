# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.utils import flt, getdate

from legal_desk.utils import calculations as calc


def execute(filters=None):
	filters = frappe._dict(filters or {})
	query = {"docstatus": 1}
	for field in ("client", "matter"):
		if filters.get(field):
			query[field] = filters.get(field)
	entries = frappe.get_list(
		"Legal Trust Entry",
		filters=query,
		fields=[
			"name",
			"entry_date",
			"client_name",
			"matter",
			"matter_title",
			"entry_type",
			"amount",
			"invoice",
			"reference_no",
			"description",
		],
		order_by="entry_date asc, creation asc",
		limit_page_length=0,
	)
	start = getdate(filters.from_date) if filters.from_date else None
	end = getdate(filters.to_date) if filters.to_date else None
	balances, data = {}, []
	for row in entries:
		effect = calc.trust_effect(row.entry_type, row.amount)
		opening = balances.get(row.matter, 0)
		balances[row.matter] = calc.money(opening + effect)
		day = getdate(row.entry_date)
		if (start and day < start) or (end and day > end):
			continue
		data.append(
			{
				**row,
				"money_in": effect if effect > 0 else 0,
				"money_out": -effect if effect < 0 else 0,
				"balance": balances[row.matter],
			}
		)
	columns = [
		{"label": _("Date"), "fieldname": "entry_date", "fieldtype": "Date", "width": 100},
		{
			"label": _("Entry"),
			"fieldname": "name",
			"fieldtype": "Link",
			"options": "Legal Trust Entry",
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
		{"label": _("Type"), "fieldname": "entry_type", "fieldtype": "Data", "width": 150},
		{"label": _("In"), "fieldname": "money_in", "fieldtype": "Currency", "width": 110},
		{"label": _("Out"), "fieldname": "money_out", "fieldtype": "Currency", "width": 110},
		{"label": _("Matter Balance"), "fieldname": "balance", "fieldtype": "Currency", "width": 130},
		{
			"label": _("Invoice"),
			"fieldname": "invoice",
			"fieldtype": "Link",
			"options": "Legal Invoice",
			"width": 140,
		},
		{"label": _("Reference"), "fieldname": "reference_no", "fieldtype": "Data", "width": 120},
		{"label": _("Description"), "fieldname": "description", "fieldtype": "Data", "width": 220},
	]
	held = sum(v for v in balances.values())
	summary = [
		{"label": _("Held in Trust"), "value": round(held, 2), "datatype": "Currency", "indicator": "blue"},
		{
			"label": _("Matters With Money"),
			"value": len([v for v in balances.values() if flt(v) > 0]),
			"indicator": "green",
		},
	]
	return columns, data, None, None, summary
