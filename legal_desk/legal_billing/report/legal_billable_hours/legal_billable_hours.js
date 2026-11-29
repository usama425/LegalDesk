// Copyright (c) 2026, Usama Abdullah and contributors
// For license information, please see license.txt

frappe.query_reports["Legal Billable Hours"] = {
	filters: [
		{ fieldname: "from_date", label: __("From"), fieldtype: "Date", default: frappe.datetime.month_start() },
		{ fieldname: "to_date", label: __("To"), fieldtype: "Date", default: frappe.datetime.get_today() },
		{ fieldname: "timekeeper", label: __("Timekeeper"), fieldtype: "Link", options: "Legal Timekeeper" },
	],
	formatter(value, row, column, data, default_formatter) {
		value = default_formatter(value, row, column, data);
		if (column.fieldname === "utilization" && data) value = data.utilization >= 90 ? `<b class="text-success">${value}</b>` : data.utilization < 60 ? `<span class="text-danger">${value}</span>` : value;
		return value;
	},
};
