// Copyright (c) 2026, Usama Abdullah and contributors
// For license information, please see license.txt

frappe.ui.form.on("LegalDesk Settings", {
	refresh(frm) {
		frm.add_custom_button(__("Load Sample Data"), () =>
			frappe.confirm(
				__("Create a sample firm with five lawyers, eight clients and matters, three months of time, hearings, invoices, trust money and documents? This only works while there are no clients."),
				() => frappe.xcall("legal_desk.api.load_sample_data").then((message) => frappe.msgprint(message))
			)
		);
		frm.add_custom_button(__("Open the Client Portal"), () => window.open("/my-cases"));
	},
});
