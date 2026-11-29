// Copyright (c) 2026, Usama Abdullah and contributors
// For license information, please see license.txt

frappe.listview_settings["Legal Deadline"] = {
	add_fields: ["status", "due_date"],
	get_indicator(doc) {
		if (doc.status === "Open" && doc.due_date < frappe.datetime.get_today()) return [__("Overdue"), "red", "status,=,Open"];
		return legal.indicator(doc.status);
	},
};
