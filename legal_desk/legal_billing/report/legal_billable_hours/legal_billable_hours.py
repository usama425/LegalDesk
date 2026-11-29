# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

from collections import OrderedDict

import frappe
from frappe import _
from frappe.utils import flt, get_first_day, getdate, nowdate

from legal_desk.utils import calculations as calc


def execute(filters=None):
	filters = frappe._dict(filters or {})
	start = getdate(filters.from_date or get_first_day(nowdate()))
	end = getdate(filters.to_date or nowdate())
	query = {"entry_date": ("between", (start, end))}
	if filters.timekeeper:
		query["timekeeper"] = filters.timekeeper
	entries = frappe.get_list(
		"Legal Time Entry",
		filters=query,
		fields=["timekeeper", "hours", "billable", "billable_hours", "amount", "standard_value", "status"],
		limit_page_length=0,
	)
	keepers = {
		r.name: r
		for r in frappe.get_all(
			"Legal Timekeeper", fields=["name", "full_name", "classification", "annual_target_hours"]
		)
	}
	rows = OrderedDict()
	for entry in entries:
		row = rows.setdefault(
			entry.timekeeper,
			{
				"timekeeper": entry.timekeeper,
				"hours": 0.0,
				"billable": 0.0,
				"non_billable": 0.0,
				"billed_hours": 0.0,
				"value": 0.0,
				"billed_value": 0.0,
				"written_off": 0.0,
			},
		)
		row["hours"] += flt(entry.hours)
		if entry.billable:
			row["billable"] += flt(entry.hours)
			row["value"] += flt(entry.amount)
		else:
			row["non_billable"] += flt(entry.hours)
		if entry.status == "Billed":
			row["billed_hours"] += flt(entry.billable_hours)
			row["billed_value"] += flt(entry.amount)
		if entry.status == "Written Off":
			row["written_off"] += flt(entry.amount)
	data = []
	for name, row in rows.items():
		keeper = keepers.get(name) or frappe._dict()
		target = calc.target_hours(keeper.annual_target_hours, start, end)
		row.update(
			{
				"full_name": keeper.full_name,
				"classification": keeper.classification,
				"target": target,
				"utilization": calc.utilization(row["billable"], target),
				"hours": round(row["hours"], 2),
				"billable": round(row["billable"], 2),
				"non_billable": round(row["non_billable"], 2),
				"billed_hours": round(row["billed_hours"], 2),
			}
		)
		data.append(row)
	data.sort(key=lambda r: -r["billable"])
	columns = [
		{
			"label": _("Timekeeper"),
			"fieldname": "timekeeper",
			"fieldtype": "Link",
			"options": "Legal Timekeeper",
			"width": 100,
		},
		{"label": _("Name"), "fieldname": "full_name", "fieldtype": "Data", "width": 150},
		{"label": _("Position"), "fieldname": "classification", "fieldtype": "Data", "width": 100},
		{"label": _("Hours"), "fieldname": "hours", "fieldtype": "Float", "width": 80},
		{"label": _("Billable"), "fieldname": "billable", "fieldtype": "Float", "width": 80},
		{"label": _("Non-Billable"), "fieldname": "non_billable", "fieldtype": "Float", "width": 100},
		{"label": _("Target"), "fieldname": "target", "fieldtype": "Float", "width": 80},
		{"label": _("Utilization (%)"), "fieldname": "utilization", "fieldtype": "Percent", "width": 110},
		{"label": _("Value of Billable Time"), "fieldname": "value", "fieldtype": "Currency", "width": 150},
		{"label": _("Billed Hours"), "fieldname": "billed_hours", "fieldtype": "Float", "width": 100},
		{"label": _("Billed Value"), "fieldname": "billed_value", "fieldtype": "Currency", "width": 120},
		{"label": _("Written Off"), "fieldname": "written_off", "fieldtype": "Currency", "width": 110},
	]
	chart = {
		"data": {
			"labels": [r["full_name"] or r["timekeeper"] for r in data],
			"datasets": [
				{"name": _("Billable"), "values": [r["billable"] for r in data]},
				{"name": _("Non-Billable"), "values": [r["non_billable"] for r in data]},
			],
		},
		"type": "bar",
		"barOptions": {"stacked": 1},
		"colors": ["#1e3a8a", "#94a3b8"],
	}
	total = sum(r["hours"] for r in data)
	billable = sum(r["billable"] for r in data)
	summary = [
		{"label": _("Hours"), "value": round(total, 1), "indicator": "blue"},
		{"label": _("Billable"), "value": f"{calc.pct(billable, total)}%", "indicator": "green"},
		{
			"label": _("Value of Billable Time"),
			"value": round(sum(r["value"] for r in data), 2),
			"datatype": "Currency",
			"indicator": "purple",
		},
	]
	return columns, data, None, chart, summary
