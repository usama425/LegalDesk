// Copyright (c) 2026, Usama Abdullah and contributors
// For license information, please see license.txt

frappe.query_reports["Legal Matter Profitability"] = {
	filters: [
		{ fieldname: "practice_area", label: __("Practice Area"), fieldtype: "Link", options: "Legal Practice Area" },
		{ fieldname: "client", label: __("Client"), fieldtype: "Link", options: "Legal Client" },
		{ fieldname: "status", label: __("Status"), fieldtype: "Select", options: ["", "Intake", "Open", "On Hold", "Closed"] },
	],
	formatter(value, row, column, data, default_formatter) {
		value = default_formatter(value, row, column, data);
		if (column.fieldname === "profit" && data && data.profit < 0) value = `<span class="text-danger">${value}</span>`;
		return value;
	},
};
