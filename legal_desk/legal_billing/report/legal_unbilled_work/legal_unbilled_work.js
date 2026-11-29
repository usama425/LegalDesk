// Copyright (c) 2026, Usama Abdullah and contributors
// For license information, please see license.txt

frappe.query_reports["Legal Unbilled Work"] = {
	filters: [
		{ fieldname: "as_on", label: __("As On"), fieldtype: "Date", default: frappe.datetime.get_today() },
		{ fieldname: "responsible_lawyer", label: __("Responsible Lawyer"), fieldtype: "Link", options: "Legal Timekeeper" },
	],
};
