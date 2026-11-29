// Copyright (c) 2026, Usama Abdullah and contributors
// For license information, please see license.txt

frappe.query_reports["Legal Hearing Cause List"] = {
	filters: [
		{ fieldname: "from_date", label: __("From"), fieldtype: "Date", default: frappe.datetime.get_today() },
		{ fieldname: "to_date", label: __("To"), fieldtype: "Date", default: frappe.datetime.add_days(frappe.datetime.get_today(), 6) },
		{ fieldname: "court", label: __("Court"), fieldtype: "Link", options: "Legal Court" },
		{ fieldname: "appearing_lawyer", label: __("Lawyer"), fieldtype: "Link", options: "Legal Timekeeper" },
		{ fieldname: "include_cancelled", label: __("Include Cancelled"), fieldtype: "Check" },
	],
	formatter(value, row, column, data, default_formatter) {
		value = default_formatter(value, row, column, data);
		if (column.fieldname === "status" && data && data.status) value = legal.pill(data.status);
		return value;
	},
};
