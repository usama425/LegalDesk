// Copyright (c) 2026, Usama Abdullah and contributors
// For license information, please see license.txt

frappe.listview_settings["Legal Expense"] = {
	add_fields: ["status"],
	get_indicator(doc) {
		return legal.indicator(doc.status);
	},
};
