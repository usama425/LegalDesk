// Copyright (c) 2026, Usama Abdullah and contributors
// For license information, please see license.txt

frappe.query_reports["Legal Conflict Check Register"] = {
	filters: [
		{ fieldname: "from_date", label: __("From"), fieldtype: "Date", default: frappe.datetime.add_months(frappe.datetime.get_today(), -6) },
		{ fieldname: "to_date", label: __("To"), fieldtype: "Date", default: frappe.datetime.get_today() },
		{ fieldname: "status", label: __("Status"), fieldtype: "Select", options: ["", "Draft", "Possible Conflict", "No Conflict Found", "Cleared", "Waived", "Declined"] },
	],
	formatter(value, row, column, data, default_formatter) {
		value = default_formatter(value, row, column, data);
		if (column.fieldname === "status" && data && data.status) value = legal.pill(data.status);
		return value;
	},
};
