// Copyright (c) 2026, Usama Abdullah and contributors
// For license information, please see license.txt

frappe.query_reports["Legal Upcoming Deadlines"] = {
	filters: [
		{ fieldname: "days", label: __("Next (Days)"), fieldtype: "Int", default: 30 },
		{ fieldname: "assigned_to", label: __("Assigned To"), fieldtype: "Link", options: "User" },
		{ fieldname: "deadline_type", label: __("Type"), fieldtype: "Select", options: ["", "Court Filing", "Limitation Period", "Appeal", "Response", "Hearing Preparation", "Compliance", "Internal"] },
		{ fieldname: "matter", label: __("Matter"), fieldtype: "Link", options: "Legal Matter" },
	],
	formatter(value, row, column, data, default_formatter) {
		value = default_formatter(value, row, column, data);
		if (column.fieldname === "days_left" && data) value = data.days_left < 0 ? `<b class="text-danger">${value}</b>` : data.days_left <= 3 ? `<b class="text-warning">${value}</b>` : value;
		if (["priority", "status"].includes(column.fieldname) && data) value = legal.pill(data[column.fieldname]);
		return value;
	},
};
