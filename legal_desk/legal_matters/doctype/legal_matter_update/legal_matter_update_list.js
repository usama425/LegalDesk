// Copyright (c) 2026, Usama Abdullah and contributors
// For license information, please see license.txt

frappe.listview_settings["Legal Matter Update"] = {
	add_fields: ["visibility"],
	get_indicator(doc) {
		return legal.indicator(doc.visibility, "visibility");
	},
};
