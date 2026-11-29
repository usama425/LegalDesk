// Copyright (c) 2026, Usama Abdullah and contributors
// For license information, please see license.txt

frappe.listview_settings["Legal Matter"] = {
	add_fields: ["status", "confidential"],
	get_indicator(doc) {
		return legal.indicator(doc.status);
	},
};
