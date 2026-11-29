// Copyright (c) 2026, Usama Abdullah and contributors
// For license information, please see license.txt

frappe.listview_settings["Legal Time Entry"] = {
	add_fields: ["status", "billable"],
	get_indicator(doc) {
		if (!doc.billable) return [__("Non-Billable"), "gray", "billable,=,0"];
		return legal.indicator(doc.status);
	},
};
