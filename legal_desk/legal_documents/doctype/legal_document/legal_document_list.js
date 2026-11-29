// Copyright (c) 2026, Usama Abdullah and contributors
// For license information, please see license.txt

frappe.listview_settings["Legal Document"] = {
	add_fields: ["confidentiality", "shared_with_client"],
	get_indicator(doc) {
		if (doc.shared_with_client) return [__("Shared"), "blue", "shared_with_client,=,1"];
		return legal.indicator(doc.confidentiality, "confidentiality");
	},
};
