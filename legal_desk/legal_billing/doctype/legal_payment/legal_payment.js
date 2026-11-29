// Copyright (c) 2026, Usama Abdullah and contributors
// For license information, please see license.txt

frappe.ui.form.on("Legal Payment", {
	setup(frm) {
		frm.set_query("invoice", () => ({ filters: { client: frm.doc.client, docstatus: 1, outstanding_amount: [">", 0] } }));
		frm.set_query("payment_mode", () => ({ filters: { is_active: 1 } }));
	},
	invoice(frm) {
		if (!frm.doc.invoice) return;
		frappe.db.get_value("Legal Invoice", frm.doc.invoice, ["client", "outstanding_amount"]).then(({ message }) => {
			if (!frm.doc.client) frm.set_value("client", message.client);
			if (!frm.doc.amount) frm.set_value("amount", message.outstanding_amount);
		});
	},
});
