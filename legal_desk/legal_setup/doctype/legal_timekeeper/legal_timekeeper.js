// Copyright (c) 2026, Usama Abdullah and contributors
// For license information, please see license.txt

frappe.ui.form.on("Legal Timekeeper", {
	refresh(frm) {
		if (frm.is_new()) return;
		frm.add_custom_button(__("Timesheet"), () => frappe.set_route("legal-timesheet", { timekeeper: frm.doc.name }));
	},
});
