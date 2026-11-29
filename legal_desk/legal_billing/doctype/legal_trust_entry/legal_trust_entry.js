// Copyright (c) 2026, Usama Abdullah and contributors
// For license information, please see license.txt

frappe.ui.form.on("Legal Trust Entry", {
	setup(frm) {
		frm.set_query("matter", () => ({ filters: { client: frm.doc.client } }));
		frm.set_query("invoice", () => ({ filters: { matter: frm.doc.matter, docstatus: 1, outstanding_amount: [">", 0] } }));
	},
	matter(frm) {
		frm.trigger("show_balance");
		if (frm.doc.matter && !frm.doc.client) frappe.db.get_value("Legal Matter", frm.doc.matter, "client").then(({ message }) => frm.set_value("client", message.client));
	},
	refresh(frm) {
		frm.trigger("show_balance");
	},
	show_balance(frm) {
		if (!frm.doc.matter || frm.doc.docstatus !== 0) return;
		frappe.db.get_value("Legal Matter", frm.doc.matter, "trust_balance").then(({ message }) =>
			frm.set_intro(__("Held in trust for this matter now: {0}. Client money can never go below zero.", [legal.money(message.trust_balance)]))
		);
	},
});
