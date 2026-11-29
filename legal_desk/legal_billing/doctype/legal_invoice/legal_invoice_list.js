// Copyright (c) 2026, Usama Abdullah and contributors
// For license information, please see license.txt

frappe.listview_settings["Legal Invoice"] = {
	add_fields: ["status", "docstatus"],
	get_indicator(doc) {
		return legal.indicator(doc.status);
	},
};
