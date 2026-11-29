// Copyright (c) 2026, Usama Abdullah and contributors
// For license information, please see license.txt

frappe.query_reports["Legal Trust Ledger"] = {
	filters: [
		{ fieldname: "client", label: __("Client"), fieldtype: "Link", options: "Legal Client" },
		{ fieldname: "matter", label: __("Matter"), fieldtype: "Link", options: "Legal Matter" },
		{ fieldname: "from_date", label: __("From"), fieldtype: "Date" },
		{ fieldname: "to_date", label: __("To"), fieldtype: "Date" },
	],
};
