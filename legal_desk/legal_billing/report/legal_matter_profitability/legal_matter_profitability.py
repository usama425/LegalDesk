# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.utils import flt

from legal_desk.utils import calculations as calc
from legal_desk.utils.permissions import matter_condition


def execute(filters=None):
	filters = frappe._dict(filters or {})
	condition = matter_condition("m.name", billing=True)
	where = ["1 = 1"]
	values = {}
	if condition:
		where.append(condition)
	for field in ("practice_area", "status", "client"):
		if filters.get(field):
			where.append(f"m.{field} = %({field})s")
			values[field] = filters.get(field)
	rows = frappe.db.sql(
		f"""select m.name as matter, m.matter_title, m.client_name, m.practice_area, m.billing_type, m.status,
			coalesce(t.hours, 0) as hours, coalesce(t.standard_value, 0) as standard_value, coalesce(t.cost, 0) as cost,
			coalesce(i.fees, 0) as fees_billed, coalesce(i.collected, 0) as collected, coalesce(i.outstanding, 0) as outstanding,
			m.unbilled_amount
		from `tabLegal Matter` m
		left join (
			select te.matter, sum(te.hours) as hours, sum(te.standard_value) as standard_value, sum(te.hours * coalesce(k.cost_rate, 0)) as cost
			from `tabLegal Time Entry` te join `tabLegal Timekeeper` k on k.name = te.timekeeper group by te.matter
		) t on t.matter = m.name
		left join (
			select matter, sum(fees_total - discount_amount) as fees, sum(paid_amount + trust_applied) as collected, sum(outstanding_amount) as outstanding
			from `tabLegal Invoice` where docstatus = 1 group by matter
		) i on i.matter = m.name
		where {" and ".join(where)}
		order by m.modified desc""",
		values,
		as_dict=True,
	)
	for row in rows:
		row.profit = calc.money(flt(row.collected) - flt(row.cost))
		row.realization = calc.realization(row.fees_billed, row.standard_value)
		row.collection = calc.collection_rate(row.collected, row.fees_billed)
		row.margin = calc.pct(row.profit, row.collected) if flt(row.collected) else 0
		row.hours = round(flt(row.hours), 2)
	columns = [
		{
			"label": _("Matter"),
			"fieldname": "matter",
			"fieldtype": "Link",
			"options": "Legal Matter",
			"width": 140,
		},
		{"label": _("Title"), "fieldname": "matter_title", "fieldtype": "Data", "width": 220},
		{"label": _("Client"), "fieldname": "client_name", "fieldtype": "Data", "width": 150},
		{"label": _("Practice Area"), "fieldname": "practice_area", "fieldtype": "Data", "width": 140},
		{"label": _("Billing"), "fieldname": "billing_type", "fieldtype": "Data", "width": 100},
		{"label": _("Hours"), "fieldname": "hours", "fieldtype": "Float", "width": 70},
		{
			"label": _("Value at Standard Rates"),
			"fieldname": "standard_value",
			"fieldtype": "Currency",
			"width": 150,
		},
		{"label": _("Fees Billed"), "fieldname": "fees_billed", "fieldtype": "Currency", "width": 120},
		{"label": _("Collected"), "fieldname": "collected", "fieldtype": "Currency", "width": 120},
		{"label": _("Cost of Time"), "fieldname": "cost", "fieldtype": "Currency", "width": 120},
		{"label": _("Profit"), "fieldname": "profit", "fieldtype": "Currency", "width": 110},
		{"label": _("Margin (%)"), "fieldname": "margin", "fieldtype": "Percent", "width": 90},
		{"label": _("Realization (%)"), "fieldname": "realization", "fieldtype": "Percent", "width": 110},
		{"label": _("Collection (%)"), "fieldname": "collection", "fieldtype": "Percent", "width": 110},
		{"label": _("Unbilled"), "fieldname": "unbilled_amount", "fieldtype": "Currency", "width": 110},
	]
	billed = sum(flt(r.fees_billed) for r in rows)
	summary = [
		{"label": _("Fees Billed"), "value": round(billed, 2), "datatype": "Currency", "indicator": "blue"},
		{
			"label": _("Realization"),
			"value": f"{calc.realization(billed, sum(flt(r.standard_value) for r in rows if flt(r.fees_billed)))}%",
			"indicator": "green",
		},
		{
			"label": _("Collection"),
			"value": f"{calc.collection_rate(sum(flt(r.collected) for r in rows), billed)}%",
			"indicator": "orange",
		},
		{
			"label": _("Profit"),
			"value": round(sum(flt(r.profit) for r in rows), 2),
			"datatype": "Currency",
			"indicator": "purple",
		},
	]
	message = _(
		"Realization = fees billed ÷ the value of the billed time at standard rates. Collection = money received ÷ fees billed. Profit = money received − cost of time."
	)
	return columns, rows, message, None, summary
