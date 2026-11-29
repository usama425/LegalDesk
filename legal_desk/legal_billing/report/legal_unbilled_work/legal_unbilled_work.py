# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.utils import date_diff, flt, getdate, nowdate

from legal_desk.utils.permissions import matter_condition

BUCKETS = (("0-30 Days", 30), ("31-60 Days", 60), ("61-90 Days", 90), ("Over 90 Days", 10**6))


def execute(filters=None):
	filters = frappe._dict(filters or {})
	today = getdate(filters.as_on or nowdate())
	condition = matter_condition("w.matter", billing=True)
	extra = " and m.responsible_lawyer = %(lawyer)s" if filters.responsible_lawyer else ""
	rows = frappe.db.sql(
		f"""select w.matter, m.matter_title, m.client_name, m.billing_type, m.responsible_lawyer, w.work_date, w.amount, w.hours, w.kind
		from (
			select matter, entry_date as work_date, amount, billable_hours as hours, 'Time' as kind from `tabLegal Time Entry`
			where status = 'Unbilled' and billable = 1 and entry_date <= %(today)s
			union all
			select matter, expense_date, amount, 0, 'Expense' from `tabLegal Expense`
			where status = 'Unbilled' and billable = 1 and expense_date <= %(today)s
		) w join `tabLegal Matter` m on m.name = w.matter
		where 1 = 1 {"and " + condition if condition else ""}{extra}""",
		{"today": today, "lawyer": filters.responsible_lawyer},
		as_dict=True,
	)
	lawyers = dict(frappe.get_all("Legal Timekeeper", fields=["name", "full_name"], as_list=True))
	matters = {}
	for row in rows:
		m = matters.setdefault(
			row.matter,
			{"matter": row.matter, "matter_title": row.matter_title, "client_name": row.client_name, "billing_type": row.billing_type,
			 "lawyer": lawyers.get(row.responsible_lawyer), "hours": 0.0, "time": 0.0, "expenses": 0.0, "oldest": row.work_date,
			 **{label: 0.0 for label, _limit in BUCKETS}},
		)  # fmt: skip
		age = date_diff(today, row.work_date)
		bucket = next(label for label, limit in BUCKETS if age <= limit)
		m[bucket] += flt(row.amount)
		m["hours"] += flt(row.hours)
		m["time" if row.kind == "Time" else "expenses"] += flt(row.amount)
		m["oldest"] = min(m["oldest"], row.work_date)
	data = sorted(matters.values(), key=lambda m: m["oldest"])
	for m in data:
		m["total"] = round(m["time"] + m["expenses"], 2)
		m["hours"] = round(m["hours"], 2)
	columns = [
		{
			"label": _("Matter"),
			"fieldname": "matter",
			"fieldtype": "Link",
			"options": "Legal Matter",
			"width": 140,
		},
		{"label": _("Title"), "fieldname": "matter_title", "fieldtype": "Data", "width": 230},
		{"label": _("Client"), "fieldname": "client_name", "fieldtype": "Data", "width": 150},
		{"label": _("Lawyer"), "fieldname": "lawyer", "fieldtype": "Data", "width": 130},
		{"label": _("Billing"), "fieldname": "billing_type", "fieldtype": "Data", "width": 100},
		{"label": _("Hours"), "fieldname": "hours", "fieldtype": "Float", "width": 70},
		{"label": _("Time"), "fieldname": "time", "fieldtype": "Currency", "width": 110},
		{"label": _("Expenses"), "fieldname": "expenses", "fieldtype": "Currency", "width": 100},
		{"label": _("Total"), "fieldname": "total", "fieldtype": "Currency", "width": 110},
		{"label": _("Oldest Work"), "fieldname": "oldest", "fieldtype": "Date", "width": 100},
	] + [
		{"label": _(label), "fieldname": label, "fieldtype": "Currency", "width": 110}
		for label, _limit in BUCKETS
	]
	chart = {
		"data": {
			"labels": [_(label) for label, _limit in BUCKETS],
			"datasets": [
				{
					"name": _("Unbilled"),
					"values": [round(sum(m[label] for m in data), 2) for label, _limit in BUCKETS],
				}
			],
		},
		"type": "bar",
		"colors": ["#7c3aed"],
		"fieldtype": "Currency",
	}
	summary = [
		{
			"label": _("Unbilled Work"),
			"value": round(sum(m["total"] for m in data), 2),
			"datatype": "Currency",
			"indicator": "purple",
		},
		{
			"label": _("Older Than 60 Days"),
			"value": round(sum(m["61-90 Days"] + m["Over 90 Days"] for m in data), 2),
			"datatype": "Currency",
			"indicator": "red",
		},
		{"label": _("Matters"), "value": len(data), "indicator": "blue"},
	]
	return columns, data, None, chart, summary
