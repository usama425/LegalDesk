# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

from collections import OrderedDict

import frappe
from frappe import _
from frappe.utils import add_months, date_diff, flt, getdate, nowdate


def execute(filters=None):
	filters = frappe._dict(filters or {})
	today = getdate(nowdate())
	start = getdate(filters.from_date or add_months(today, -12))
	end = getdate(filters.to_date or today)
	matters = frappe.get_list(
		"Legal Matter",
		fields=[
			"name",
			"practice_area",
			"status",
			"open_date",
			"close_date",
			"unbilled_amount",
			"outstanding_amount",
			"billed_amount",
		],
		limit_page_length=0,
	)
	areas = OrderedDict()
	for row in matters:
		area = areas.setdefault(
			row.practice_area,
			{
				"practice_area": row.practice_area,
				"open": 0,
				"on_hold": 0,
				"intake": 0,
				"opened": 0,
				"closed": 0,
				"durations": [],
				"unbilled": 0.0,
				"outstanding": 0.0,
				"billed": 0.0,
			},
		)
		area["open"] += row.status == "Open"
		area["on_hold"] += row.status == "On Hold"
		area["intake"] += row.status == "Intake"
		if row.open_date and start <= getdate(row.open_date) <= end:
			area["opened"] += 1
		if row.close_date and start <= getdate(row.close_date) <= end:
			area["closed"] += 1
			if row.open_date:
				area["durations"].append(date_diff(row.close_date, row.open_date))
		area["unbilled"] += flt(row.unbilled_amount)
		area["outstanding"] += flt(row.outstanding_amount)
		area["billed"] += flt(row.billed_amount)
	data = []
	for area in areas.values():
		durations = area.pop("durations")
		area["average_days"] = round(sum(durations) / len(durations)) if durations else None
		data.append(area)
	columns = [
		{
			"label": _("Practice Area"),
			"fieldname": "practice_area",
			"fieldtype": "Link",
			"options": "Legal Practice Area",
			"width": 190,
		},
		{"label": _("Open"), "fieldname": "open", "fieldtype": "Int", "width": 70},
		{"label": _("On Hold"), "fieldname": "on_hold", "fieldtype": "Int", "width": 80},
		{"label": _("In Intake"), "fieldname": "intake", "fieldtype": "Int", "width": 80},
		{"label": _("Opened in Period"), "fieldname": "opened", "fieldtype": "Int", "width": 120},
		{"label": _("Closed in Period"), "fieldname": "closed", "fieldtype": "Int", "width": 120},
		{"label": _("Average Days to Close"), "fieldname": "average_days", "fieldtype": "Int", "width": 150},
		{"label": _("Billed"), "fieldname": "billed", "fieldtype": "Currency", "width": 120},
		{"label": _("Unbilled"), "fieldname": "unbilled", "fieldtype": "Currency", "width": 120},
		{"label": _("Owed"), "fieldname": "outstanding", "fieldtype": "Currency", "width": 120},
	]
	chart = {
		"data": {
			"labels": [d["practice_area"] for d in data],
			"datasets": [
				{"name": _("Opened"), "values": [d["opened"] for d in data]},
				{"name": _("Closed"), "values": [d["closed"] for d in data]},
			],
		},
		"type": "bar",
		"colors": ["#1e3a8a", "#16a34a"],
	}
	return columns, data, None, chart
