// Copyright (c) 2026, Usama Abdullah and contributors
// For license information, please see license.txt

frappe.ui.form.on("Legal Invoice", {
	setup(frm) {
		frm.set_query("matter", () => ({ filters: { client: frm.doc.client, status: ["!=", "Intake"] } }));
	},
	matter(frm) {
		if (!frm.doc.matter) return;
		frappe.db.get_value("Legal Matter", frm.doc.matter, ["client", "discount_percent"]).then(({ message }) => {
			if (!frm.doc.client) frm.set_value("client", message.client);
			if (message.discount_percent) frm.set_value("discount_percent", message.discount_percent);
		});
	},
	refresh(frm) {
		const doc = frm.doc;
		if (doc.docstatus === 0 && doc.matter) {
			frm.add_custom_button(__("Get Unbilled Work"), () => frm.trigger("get_unbilled_work"));
		}
		if (doc.docstatus !== 1) return;
		if (doc.outstanding_amount > 0) {
			if (frappe.model.can_create("Legal Payment")) {
				frm.add_custom_button(__("Record Payment"), () => legal.payment_dialog(doc.name, doc.outstanding_amount, () => frm.reload_doc()), __("Payment"));
			}
			if (frappe.model.can_create("Legal Trust Entry")) {
				frm.add_custom_button(__("Pay From Trust"), () =>
					frappe.xcall("legal_desk.api.apply_trust", { invoice: doc.name }).then(() => frm.reload_doc()),
				__("Payment"));
			}
			if (legal.can("Legal Accounts")) {
				frm.add_custom_button(__("Write Off Balance"), () =>
					frappe.prompt({ fieldname: "reason", fieldtype: "Small Text", label: __("Why"), reqd: 1 }, (v) =>
						frappe.xcall("legal_desk.api.write_off_invoice", { invoice: doc.name, reason: v.reason }).then(() => frm.reload_doc()),
					__("Write Off")), __("Payment"));
			}
		}
		frm.add_custom_button(__("Email to Client"), () => frm.call("email_to_client").then((r) => r.message && frappe.show_alert({ message: __("Invoice emailed"), indicator: "green" })), __("Send"));
		frm.add_custom_button(__("Download LEDES File"), () => legal.download("legal_desk.api.download_ledes", { invoice: doc.name }), __("Send"));
	},
	get_unbilled_work(frm) {
		const existing = new Set((frm.doc.lines || []).map((r) => r.reference_name).filter(Boolean));
		// on a fixed-fee matter the time is listed for the record but the fee line carries the price
		const fixed = frm.doc.billing_type === "Fixed Fee";
		frm.call("get_unbilled_work").then(({ message }) => {
			let added = 0;
			message.time.forEach((t) => {
				if (existing.has(t.name)) return;
				const amount = fixed ? 0 : t.amount;
				frm.add_child("lines", { line_type: "Fee", entry_date: t.entry_date, timekeeper: t.timekeeper, description: t.description, hours: t.billable_hours, rate: fixed ? 0 : t.rate, amount, standard_amount: amount, activity: t.activity, reference_doctype: "Legal Time Entry", reference_name: t.name });
				added++;
			});
			message.expenses.forEach((e) => {
				if (existing.has(e.name)) return;
				frm.add_child("lines", { line_type: "Expense", entry_date: e.expense_date, description: e.description, amount: e.amount, standard_amount: e.amount, expense_type: e.expense_type, reference_doctype: "Legal Expense", reference_name: e.name });
				added++;
			});
			frm.refresh_field("lines");
			frappe.show_alert({ message: added ? __("{0} lines added: save to update the totals", [added]) : __("Nothing new to add"), indicator: added ? "green" : "orange" });
		});
	},
});

frappe.ui.form.on("Legal Invoice Line", {
	hours: (frm, cdt, cdn) => frm.script_manager.trigger("rate", cdt, cdn),
	rate(frm, cdt, cdn) {
		const row = locals[cdt][cdn];
		if (row.line_type === "Fee" && row.hours && row.rate) frappe.model.set_value(cdt, cdn, "amount", flt(row.hours * row.rate, 2));
	},
});
